# Spec: auto-instrumentation

> **Capability:** `auto-instrumentation`
> **Origen:** `openspec/changes/bloque-7-observabilidad/specs/auto-instrumentation/spec.md` — única fuente
> que toca esta capability; su único bloque de operación es `## ADDED Requirements`.
> **Merge:** realizado al archivar `bloque-7-observabilidad`. Copia literal de los requirements: no se
> reescribió, reordenó ni tradujo nada. El encabezado de operación delta
> `## ADDED Requirements` pasa a `## Requirements` porque este archivo ya no es un delta.
> **Secciones NO normativas de este archivo (son notas, NO requirements):** `Nota de testing` (antes de los requirements); `Nota de reconciliación (F1/F2 — implementación)` (DESPUÉS de los requirements); `Comportamientos diferidos (NO en esta capability)` (DESPUÉS de los requirements)
>
> **Modificado por `query-latency-baseline`** (carril Chico, archivado el 2026-10-06). **Modifico 3**: `instrumentors-se-instalan-una-unica-vez-tras-el-provider` (Redis solo si `instrument_redis`; el worker no lo instala), `redis-instrumentor-cubre-el-pool-arq` (cubre el encolado desde el api), `httpx-instrumentor-cubre-embeddings-ollama` (el padre del span httpx pasa a ser `rag.embedder`).
> Delta de origen: `openspec/changes/archive/2026-10-06-query-latency-baseline/specs/auto-instrumentation/spec.md`. Evidencia, espejo del ledger de review
> (`openspec/changes/archive/2026-10-06-query-latency-baseline/reviews/ledger.md`, no es un receipt) y trabajo abierto en `sdd/query-latency-baseline/archive-report` (Engram).
>
> **Nota ajustada al archivar `streaming-e-hilo-de-conversacion`** (2026-10-10, sin cambio normativo): el ítem "stream() tokens en ClaudeAdapter" de *Comportamientos diferidos* se marca resuelto. Ver `openspec/changes/archive/2026-10-10-streaming-e-hilo-de-conversacion/specs/custom-spans-llm-rag/spec.md`.

| Campo | Valor |
|-------|-------|
| Capability | `auto-instrumentation` |
| Change | `bloque-7-observabilidad` |
| Tarea roadmap | B7.2 (OTel SDK backend — auto HTTP/DB/Redis/httpx/OpenSearch) |
| Trazabilidad proposal | §F1 "Bootstrap OTel backend + auto-instrumentacion HTTP/DB/Redis/httpx/OpenSearch"; §Decisiones AD-B7-2, AD-B7-4, AD-B7-5; §Riesgos R3, R5, R8 |
| Decisiones resueltas | AD-B7-1 (opentelemetry-api inline en rag/ como cross-cutting, no-op sin TracerProvider); AD-B7-2 (tres puntos de anclaje no solapados); AD-B7-3 (frontera SDK enforce via test de pureza pytest AST-walk — NO import-linter, limitacion empirica verificada); AD-B7-4 (exporter OTLP gRPC :4317); AD-B7-5 (SQLAlchemy instrumentor UNICAMENTE — NO asyncpg, evita doble conteo); AD-B7-7 (OTEL_SERVICE_NAME inline por workload, resto via envFrom); AD-B7-8 (rag corre dentro del proceso api, hereda TracerProvider; rag-deployment.yaml standalone con OTEL_SERVICE_NAME cosmetico hasta entrypoint real) |
| ADR relacionados | ADR-035 (deploy SigNoz/OTel Collector local — a producir en F3); ADR-036 (frontera OTel + pureza hexagonal — a producir en F3) |
| Archivos afectados | `apps/backend/src/mobeats_kb/api/telemetry.py` (NUEVO — configure_otel, _install_auto_instrumentation); `apps/backend/src/mobeats_kb/api/settings.py` (campos otel_*); `apps/backend/src/mobeats_kb/api/main.py` (invocacion configure_otel); `apps/backend/infrastructure/adapters/queue/worker_settings.py` (_worker_startup + _make_job_wrapper span arq); `apps/backend/pyproject.toml` (deps nuevas instrumentors + exporter gRPC); `apps/backend/tests/unit/observability/` (tests TDD nuevos) |
| Depende de | `otel-bootstrap` (capability hermana — Settings + configure_otel deben existir antes de instalar instrumentors); B1 (cluster K8s + ConfigMap mobeats-kb-otel-config con OTEL_EXPORTER_OTLP_ENDPOINT); B3 (contrato HTTP frozen — B7 es puramente aditivo, no toca schemas); B5 (pipeline RAG real — los instrumentors cubren los adapters que los nodos usan) |
| Habilita | `custom-spans-llm-rag` (capability hermana — los spans auto de DB/httpx/OpenSearch anidan bajo los spans de nodo RAG; sin los instrumentors no hay anidacion correcta); `signoz-helm-deploy` (el Collector necesita tener datos reales para el gate F1 E2E); F1 gate (POST /query genera traza con span HTTP root + hijos auto) |
| Modo testing | **Strict TDD — uv run pytest** con `InMemorySpanExporter` + `TracerProvider` de test (SimpleSpanProcessor para export sincrono). Testcontainers para Postgres + OpenSearch en test de integracion. TESTCONTAINERS_RYUK_DISABLED=true en Windows. Cobertura gate: `uv run pytest -o addopts="" --cov=mobeats_kb.api.telemetry --cov-branch --cov-fail-under=80`. Los instrumentors son no-op si no hay TracerProvider (R3): los tests existentes de nodos y adapters NO se modifican. |

---

## Nota de testing

Esta capability establece la base de la auto-instrumentacion observable. Los tests DEBEN:

- Existir y fallar (RED) antes de que `api/telemetry.py` tenga `_install_auto_instrumentation()` real; la implementacion los hace pasar (GREEN).
- Usar `InMemorySpanExporter` con `SimpleSpanProcessor` (sincrono) en lugar de `BatchSpanProcessor` (asincrono) para que los asserts sean inmediatos sin esperar flush.
- Monkeypatchear el `OTLPSpanExporter` real para que el test no necesite un collector corriendo: se reemplaza con el `InMemorySpanExporter` a nivel de fixture.
- El fixture `span_exporter` setea el `TracerProvider` global + `yield exporter` + `exporter.clear()` al teardown. Critico: resetear `telemetry._CONFIGURED = False` y `trace.set_tracer_provider(ProxyTracerProvider())` entre tests para evitar contaminacion de estado global.
- Los tests de auto-instrumentacion de DB/Redis/httpx/OpenSearch **eran** el plan de arriba —
  levantar la app con `OTEL_ENABLED=true` contra testcontainers reales (Postgres + OpenSearch) y
  assertar spans hijos en `exporter.get_finished_spans()` — y **nunca se escribieron así**. Lo que
  quedó en `tests/integration/observability/` fueron seis tests que creaban a mano el span que
  después asertaban; ver la nota de reconciliación (b) al pie para el estado real, test por test.
  Lo único que hoy verifica auto-instrumentación real en el camino HTTP es
  `test_real_request_produces_auto_instrumented_http_root_with_children`, y sólo la propiedad de
  forma (span HTTP raíz + hijos trazables), sobre `GET /health`.
- Test de pureza (frontera — AD-B7-3): `tests/unit/test_otel_purity.py` recorre via AST-walk los modulos de `mobeats_kb.rag`, `mobeats_kb.application`, `mobeats_kb.ports` y `mobeats_kb.domain` y asserta que ninguno importa `opentelemetry.sdk` ni `opentelemetry.exporter` (permitiendo `opentelemetry.trace` / `opentelemetry.context`). Enforcement real en CI (parte de la suite Strict TDD). El boundary se expresa EXACTO con este test porque import-linter no puede (ver Requirement `frontera-otel-sdk-boundary-test-de-pureza`). import-linter queda SIN CAMBIOS (sigue cubriendo vendor SDKs top-level: anthropic/sqlalchemy/jose/etc.).

Runner:
```
uv run pytest apps/backend/tests/unit/observability/ -o addopts="" --cov=mobeats_kb.api.telemetry --cov-branch --cov-fail-under=80
uv run pytest apps/backend/tests/unit/test_otel_purity.py -o addopts=""
uv run pytest apps/backend/tests/integration/observability/ -o addopts="" -m integration
uv run lint-imports
```

---

## Requirements

### Requirement: instrumentors-se-instalan-una-unica-vez-tras-el-provider

`api/telemetry.py` MUST exportar una funcion interna `_install_auto_instrumentation(*, instrument_redis: bool = True)` que instale exactamente los siguientes cuatro instrumentors (tres cuando `instrument_redis` es `False`) (AD-B7-5: SQLAlchemy, NO asyncpg — evita doble conteo R5):

1. `SQLAlchemyInstrumentor().instrument(engine=...)` sobre **LOS DOS** engines de Postgres: el de `session.get_engine()` (rol `mobeats_app`) y el de `identity_session.get_identity_engine()` (rol `mobeats_identity`). Son dos `AsyncEngine` distintos y el instrumentor se ata a un engine concreto, asi que hacen falta DOS llamadas.
2. `RedisInstrumentor().instrument()` — SOLO si `instrument_redis` es `True` (el default, que usa el api: cubre el encolado de jobs en el pool arq). `configure_otel(..., instrument_redis=...)` lo propaga. El worker pasa `False` y MUST NOT instalarlo: el loop de polling de arq consulta Redis aunque no haya ningun job y FUERA de todo span de job, asi que cada consulta seria una traza raiz de un solo span — del orden de dos por segundo por worker ocioso — hacia el SigNoz compartido.
3. `HTTPXClientInstrumentor().instrument()` — cubre los embeddings Ollama en `ollama_adapter.py`.
4. `OpenSearchInstrumentor().instrument()` — cubre `AsyncOpenSearch` en `opensearch_adapter.py`.

> **Deriva declarada (archivado de `query-latency-baseline`, 2026-10-06; no se corrige codigo):** el
> punto 4 nombra `OpenSearchInstrumentor`, pero `api/telemetry.py::_install_auto_instrumentation`
> instala `AioHttpClientInstrumentor`, porque `opentelemetry-instrumentation-opensearch-py` no
> existe en PyPI. La decision pendiente esta en la "Nota de reconciliación", punto (a.1).

**(Previously, `query-latency-baseline`: el punto 2 decia "`RedisInstrumentor().instrument()` — cubre el pool arq del worker", sin parametro: el worker tambien lo instalaba, y con el export de dev a signoz-dev encendido su polling ocioso inundaba el SigNoz compartido de trazas de un span. Hallazgo RESILIENCE-002 del review 4R.)**

**(Previamente el punto 1 decia `SQLAlchemyInstrumentor().instrument(engine=get_engine().sync_engine)` — "cubre TODAS las queries". Esa afirmacion dejo de ser cierta cuando identity-authz-and-areas agrego un SEGUNDO engine: el paso (A) de la resolucion de identidad — una query sobre `users` que corre en TODOS los requests protegidos — no emitia ningun span. El punto 2 citaba ademas `ValkeyBlacklistAdapter`, retirado por §5; ver el requirement `redis-instrumentor-cubre-el-pool-arq` de abajo, que lo amenda por separado — ese requirement se llamaba `redis-instrumentor-cubre-blacklist-y-pool-arq` y el nombre siguió nombrando la blacklist un ciclo entero después de que su propio cuerpo documentara que la blacklist se había retirado.)**

MUST llamarse UNICAMENTE dentro del guard `with _LOCK: if not _CONFIGURED:` de `configure_otel()`, DESPUES de que `trace.set_tracer_provider(provider)` ya fue llamado. MUST NOT instalarse si `settings.otel_enabled` es `False`. MUST NOT instalar `opentelemetry-instrumentation-asyncpg` (AD-B7-5 — causa doble conteo R5 porque todas las queries pasan por `async_sessionmaker`).

Las siguientes dependencias DEBEN agregarse a `pyproject.toml` (seccion `[project.dependencies]`, junto a las existentes de OTel):
- `opentelemetry-exporter-otlp-proto-grpc` (exporter gRPC AD-B7-4)
- `opentelemetry-instrumentation-sqlalchemy`
- `opentelemetry-instrumentation-redis`
- `opentelemetry-instrumentation-httpx`
- `opentelemetry-instrumentation-opensearch-py`

#### Scenario: _install_auto_instrumentation instala exactamente los cuatro instrumentors esperados

- **GIVEN** `OTEL_ENABLED=true` (via env + `get_settings.cache_clear()`)
- **AND** `SQLAlchemyInstrumentor`, `RedisInstrumentor`, `HTTPXClientInstrumentor`, `OpenSearchInstrumentor` mockeados con `unittest.mock.patch`
- **AND** `get_engine` y `get_identity_engine` mockeados devolviendo engines DISTINTOS entre si
- **AND** `telemetry._CONFIGURED = False` (estado limpio)
- **WHEN** `configure_otel(app=None)` es invocado
- **THEN** `SQLAlchemyInstrumentor().instrument` recibe, en orden, el `sync_engine` del engine de aplicacion y el `sync_engine` del engine de identidad
- **AND** la asercion compara los engines RECIBIDOS, no un `call_count`: un conteo de 2 pasaria instrumentando dos veces el mismo engine, que es el defecto disfrazado de arreglo
- **AND** `RedisInstrumentor().instrument` es llamado exactamente una vez sin argumentos
- **AND** `HTTPXClientInstrumentor().instrument` es llamado exactamente una vez sin argumentos
- **AND** `OpenSearchInstrumentor().instrument` es llamado exactamente una vez sin argumentos
- _Verificacion pytest:_ `test_install_auto_instrumentation_calls_all_four_instrumentors`

#### Scenario: con instrument_redis=False se instalan todos menos Redis (new)

- **GIVEN** `OTEL_ENABLED=true` y los cuatro instrumentors mockeados
- **WHEN** `configure_otel(app=None, service_name="mobeats-kb-worker", instrument_redis=False)`
- **THEN** `RedisInstrumentor().instrument` NO es llamado
- **AND** SQLAlchemy (dos engines), httpx y aiohttp-client SI se instalan
- _Verificacion pytest:_ `test_configure_otel_skips_redis_instrumentor_when_instrument_redis_is_false` (`tests/unit/observability/test_auto_instrumentation.py`)

#### Scenario: asyncpg instrumentor NO es instalado

- **GIVEN** `OTEL_ENABLED=true`
- **AND** `opentelemetry.instrumentation.asyncpg` importable (si el paquete estuviera presente)
- **WHEN** `configure_otel(app=None)` es invocado
- **THEN** ningun instrumentor de asyncpg es llamado (no figura en las llamadas mockeadas)
- _Verificacion pytest:_ `test_asyncpg_instrumentor_is_never_installed`

#### Scenario: instrumentors NO se instalan si otel_enabled es False

- **GIVEN** `OTEL_ENABLED=false`
- **AND** los cuatro instrumentors mockeados
- **AND** `telemetry._CONFIGURED = False`
- **WHEN** `configure_otel(app=None)` es invocado
- **THEN** ningun instrumentor es llamado
- **AND** `trace.set_tracer_provider` NO es llamado
- _Verificacion pytest:_ `test_instrumentors_not_installed_when_otel_disabled`

#### Scenario: instrumentors NO se instalan por segunda vez si ya fueron instalados (idempotencia)

- **GIVEN** `OTEL_ENABLED=true`
- **AND** `telemetry._CONFIGURED = True` (simula que configure_otel ya corrio)
- **AND** los cuatro instrumentors mockeados
- **WHEN** `configure_otel(app=None)` es invocado por segunda vez
- **THEN** ningun instrumentor es llamado (el guard `_CONFIGURED` previene re-instalacion)
- _Verificacion pytest:_ `test_instrumentors_not_reinstalled_when_already_configured`

---

### Requirement: sqlalchemy-instrumentor-cubre-todas-las-queries-del-sessionmaker

`SQLAlchemyInstrumentor` MUST instrumentar **los dos** engines de Postgres del proceso, usando el `sync_engine` de cada uno: el de `get_engine()` (`infrastructure/persistence/postgres/session.py`, rol `mobeats_app`) y el de `get_identity_engine()` (`infrastructure/persistence/postgres/identity_session.py`, rol `mobeats_identity`).

Todas las queries de la aplicacion — incluyendo `query.py`, `validate.py` y `tenant_guc.py` (`set_tenant_guc`) — pasan por el `async_sessionmaker` construido sobre el PRIMER engine, y el instrumentor genera un span hijo `db.query` (o `db.sql.query`) por cada operacion SQL ejecutada dentro del contexto del request.

El SEGUNDO engine NO es alcanzable desde ese sessionmaker: es una conexion fisicamente separada, con otro rol, creada precisamente para poder leer `users` ANTES de que exista un GUC de org (design §4). El paso (A) de `PostgresIdentityAdapter.resolve` corre por ahi en TODOS los requests protegidos, asi que sin esta segunda llamada esa query queda fuera de toda traza.

**(Previamente este requirement nombraba un solo engine y afirmaba que cubria "TODAS las queries". Era cierto cuando habia un solo engine y dejo de serlo con `identity-authz-and-areas`; la afirmacion sobrevivio al cambio que la volvio falsa, y el hueco era invisible en las trazas justamente porque no emitia trazas.)**

Cuando un request `POST /query` ejecuta una query SQL (por ejemplo, la busqueda semantica de chunks en `retriever.py`), el span de esa query DEBE aparecer como hijo del span activo en ese momento (el span de nodo `rag.retriever` una vez que `custom-spans-llm-rag` este implementado, o el span HTTP de FastAPI como padre directo en el gate F1 antes de que existan los spans de nodo).

MUST NOT instrumentar asyncpg directamente (AD-B7-5). El acceso crudo a la conexion en `tenant_guc.py` (`set_tenant_guc(conn, claims)`) queda cubierto porque viaja sobre la misma conexion SQLAlchemy ya instrumentada.

#### Scenario: POST /query genera un span hijo SQLAlchemy bajo el span HTTP de FastAPI

- **GIVEN** `OTEL_ENABLED=true`
- **AND** `TracerProvider` configurado con `InMemorySpanExporter` (reemplaza el OTLPSpanExporter via monkeypatch del provider antes de instalar instrumentors)
- **AND** app FastAPI levantada con `configure_otel(app)` (incluye `FastAPIInstrumentor.instrument_app`)
- **AND** testcontainer Postgres corriendo con las migraciones aplicadas
- **WHEN** `POST /query` es invocado con un payload valido `{ project_id, question }`
- **THEN** `exporter.get_finished_spans()` contiene al menos un span cuyo `name` comienza con `SELECT` o `INSERT` (span SQLAlchemy) o cuyo `attributes["db.system"] == "postgresql"`
- **AND** ese span tiene un `parent_id` (no es root) — esta anidado bajo el span HTTP de FastAPI
- _Verificacion pytest:_ **SIN VERIFICAR.** Este scenario citaba
  `test_sqlalchemy_span_appears_as_child_under_http_root`, que nunca invocó `POST /query` ni
  levantó el testcontainer de Postgres que el GIVEN exige: creaba a mano un span con
  `db.system=postgresql` y después lo asertaba, así que pasaba idéntico con
  `SQLAlchemyInstrumentor` desinstalado. Renombrado a
  `test_exporter_captures_db_system_postgresql_attribute_smoke` — que es lo que siempre fue,
  un smoke test del exporter.
  Lo que SÍ está verificado: que **los dos** engines reciben el instrumentor, en
  `tests/unit/observability/test_auto_instrumentation.py::test_install_auto_instrumentation_calls_all_four_instrumentors`
  (compara los engines RECIBIDOS, no un `call_count`). Falta el anidamiento real de un span
  SQL bajo el span HTTP, que necesita Postgres vivo.

#### Scenario: el span SQLAlchemy contiene el atributo db.system

- **GIVEN** mismas condiciones que el scenario anterior
- **WHEN** `POST /query` ejecuta queries SQL
- **THEN** existe al menos un span con `attributes["db.system"] == "postgresql"` en `get_finished_spans()`
- _Verificacion pytest:_ **SIN VERIFICAR**, y el scenario es redundante: su THEN es un
  subconjunto del anterior, que ya exige `db.system == "postgresql"`. Lo citaba
  `test_sqlalchemy_span_has_db_system_attribute`, estrictamente más débil que el otro test
  sintético — el mismo atributo puesto a mano, sin chequear nombre de span ni statement — y
  por eso fusionado dentro de `test_exporter_captures_db_system_postgresql_attribute_smoke`.
  Dos citas a dos tests sintéticos parecían dos verificaciones independientes; no había
  ninguna.

---

### Requirement: redis-instrumentor-cubre-el-pool-arq

`RedisInstrumentor` MUST instalarse de forma global (sin engine especifico — instrumenta todas las conexiones Redis del proceso) en el proceso del **api**. Esto cubre:

1. El encolado de jobs desde el api al pool de conexiones Redis de arq.

En el proceso del **worker** MUST NOT instalarse (`instrumentors-se-instalan-una-unica-vez-tras-el-provider`, punto 2): su polling ocioso produciria trazas raiz de un solo span sin parar. Los spans `arq.job.<nombre>` de `_make_job_wrapper` no dependen de este instrumentor y siguen saliendo.

Cada operacion Redis (`GET`, `SET`, `EXPIRE`, etc.) DEBE generar un span hijo con `attributes["db.system"] == "redis"` anidado bajo el span padre activo en ese momento.

**(Previamente: cubría también `ValkeyBlacklistAdapter` — auth blacklist, verificaba `jti` en cada
request autenticado. Esa blacklist fue retirada por identity-authz-and-areas §5 (Google no emite
`jti`; revocación ahora por `users.status`/`tokens_valid_from` en Postgres, que ya está cubierto por
el instrumentor de SQLAlchemy, no por este). El único consumidor real de Redis que queda es el pool
de arq — el nombre y el escenario de abajo se reescriben contra él.)**

**(Nombre del requirement corregido: era `redis-instrumentor-cubre-blacklist-y-pool-arq`. El cuerpo
documentaba desde el ciclo anterior que la blacklist estaba retirada, pero el NOMBRE seguía
nombrándola, así que cualquier búsqueda por "blacklist" seguía cayendo acá. Antes de renombrar se
grepeó el nombre viejo en todo el repo: aparecía sólo en este archivo y en el docstring de
`tests/integration/observability/test_e2e_auto_instrumentation.py`, ambos actualizados; ningún test
lo cita como identificador, así que el rename no deja citas colgando. Las copias en
`openspec/changes/archive/` conservan el nombre viejo a propósito — son el registro histórico del
ciclo en que se escribió.)**

#### Scenario: un job arq encolado genera un span Redis hijo bajo el span del job

- **GIVEN** `OTEL_ENABLED=true` con `InMemorySpanExporter`
- **AND** app levantada con `configure_otel(app)` (incluye `RedisInstrumentor`)
- **AND** Redis corriendo (testcontainer o mock del cliente Redis)
- **WHEN** un job arq es encolado (`arq.enqueue_job`)
- **THEN** `exporter.get_finished_spans()` contiene al menos un span con `attributes["db.system"] == "redis"`
- **AND** ese span tiene `parent_id != None` (anidado — no es root)
- _Verificacion pytest:_ **SIN VERIFICAR.** Lo citaba
  `test_redis_span_appears_as_child_for_arq_pool_operation` (que a su vez venía renombrado
  desde `test_redis_span_appears_as_child_for_blacklist_check`), y ese test NO encola ningún
  job: abría un span manual cuyo NOMBRE era el string `"arq.enqueue_job"` y le seteaba
  `db.system=redis` a mano. El WHEN de este scenario — "un job arq es encolado" — nunca
  ocurría, ni con `RedisInstrumentor` desinstalado cambiaba el resultado. Renombrado a
  `test_exporter_captures_nested_redis_span_smoke`.
  Ojo con la diferencia respecto del scenario de abajo: ése verifica un job **ejecutado**
  (vía `_make_job_wrapper`, código de producción) y sí está verificado de verdad. **Encolar**
  sigue sin cobertura y necesita un Redis vivo.

(Previously, `query-latency-baseline`: el punto 1 decia "El pool de conexiones Redis de arq (worker — cola de jobs)" y el worker tambien instalaba el instrumentor.)

#### Scenario: el worker no instala RedisInstrumentor (new)

- **GIVEN** `OTEL_ENABLED=true` y el `configure_otel` REAL, con los instrumentors mockeados
- **WHEN** `await _worker_startup(ctx={})`
- **THEN** `RedisInstrumentor().instrument` NO es llamado
- **AND** SQLAlchemy (dos engines), httpx y aiohttp-client SI se instalan (el bootstrap corrio)
- _Verificacion pytest:_ `test_worker_startup_does_not_instrument_redis` (`tests/unit/observability/test_bootstrap_invocation.py`)

#### Scenario: un span abierto dentro de un job anida bajo el span arq job

- **GIVEN** worker configurado con `OTEL_ENABLED=true` y `configure_otel(app=None, service_name="mobeats-kb-worker")`
- **AND** `InMemorySpanExporter` inyectado en el TracerProvider del worker
- **AND** Redis corriendo
- **WHEN** un job arq es encolado y ejecutado (via `_make_job_wrapper`)
- **THEN** `exporter.get_finished_spans()` contiene el span `arq.job.<nombre>` (root del job)
- **AND** un span abierto dentro del job anida bajo el span del job. El test lo abre a mano con
  `db.system=redis`: verifica el anidamiento que produce `_make_job_wrapper`, no el instrumentor —
  en produccion el worker ya no emite spans Redis
- _Verificacion pytest:_ `test_arq_job_executes_with_redis_child_span_under_arq_job_span`
  (integracion) — **corregido acá**: la spec origen citaba `test_arq_job_has_redis_child_spans`,
  que no resuelve a ningún test existente (mismo defecto de citas colgadas que este repo audita
  en `CLAUDE.md` — 92/843 al último barrido). Corregido al nombre real mientras se amenda este
  requirement, no se deja pasar de largo.

---

### Requirement: httpx-instrumentor-cubre-embeddings-ollama

`HTTPXClientInstrumentor` MUST instalarse de forma global (instrumenta todos los clientes httpx del proceso). Esto cubre las llamadas a Ollama en `infrastructure/adapters/embeddings/ollama_adapter.py` que generan los embeddings para la busqueda semantica.

Cada llamada HTTP saliente a Ollama DEBE generar un span hijo con `attributes["http.method"] == "POST"` y `attributes["http.url"]` apuntando al endpoint de embeddings de Ollama, anidado bajo el span padre activo (el span de nodo `rag.embedder`, o el span HTTP como padre directo en el gate F1).

(Previously: el padre nombrado era "el span de nodo `rag.retriever` cuando este implementado", porque
el retriever embebía la pregunta.)

#### Scenario: POST /query genera un span httpx hijo para la llamada a Ollama embeddings

- **GIVEN** `OTEL_ENABLED=true` con `InMemorySpanExporter`
- **AND** app levantada con `configure_otel(app)` (incluye `HTTPXClientInstrumentor`)
- **AND** Ollama mockeado (o testcontainer si disponible) — el `ollama_adapter.py` hace una llamada HTTP real a Ollama
- **WHEN** `POST /query` es invocado (que en el nodo `embedder` llama `embedding.embed(question)`)
- **THEN** `exporter.get_finished_spans()` contiene al menos un span con `attributes["http.method"] == "POST"`
- **AND** ese span tiene `parent_id != None` (anidado — no es root)
- **AND** `attributes["http.url"]` contiene la URL del endpoint Ollama embeddings
- _Verificacion pytest:_ **SIN VERIFICAR.** Lo citaba
  `test_httpx_span_appears_for_ollama_embeddings_call`, que no hace ninguna llamada httpx:
  setea `http.method=POST` y `http.url` a mano sobre un span propio y después los asserta.
  Renombrado a `test_exporter_captures_nested_httpx_span_smoke`.
  Verificarlo de verdad exige un servidor HTTP escuchando, y no alcanza con el test client:
  `HTTPXClientInstrumentor` parchea `httpx.HTTPTransport.handle_request`, mientras el
  `TestClient` de Starlette usa su propio transport, así que un request del test client no
  produce span de cliente httpx (medido).
  Que el instrumentor se instale está verificado en el unit test citado en el requirement
  `instrumentors-se-instalan-una-unica-vez-tras-el-provider`.

---

### Requirement: opensearch-instrumentor-cubre-async-open-search

`OpenSearchInstrumentor` MUST instalarse de forma global. Esto cubre `AsyncOpenSearch` en `infrastructure/adapters/search/opensearch_adapter.py`, que ejecuta las busquedas lexicales (BM25) en el nodo `retriever`.

Cada operacion OpenSearch DEBE generar un span hijo con `attributes["db.system"] == "elasticsearch"` (nombre estandar OTel para OpenSearch/Elasticsearch) anidado bajo el span padre activo.

#### Scenario: POST /query genera un span OpenSearch hijo para la busqueda lexical

- **GIVEN** `OTEL_ENABLED=true` con `InMemorySpanExporter`
- **AND** app levantada con `configure_otel(app)` (incluye `OpenSearchInstrumentor`)
- **AND** testcontainer OpenSearch corriendo con el indice de chunks existente
- **WHEN** `POST /query` es invocado (que en el nodo `retriever` ejecuta la busqueda BM25 via `opensearch_adapter`)
- **THEN** `exporter.get_finished_spans()` contiene al menos un span con `attributes["db.system"] == "elasticsearch"` (o `"opensearch"` segun la version del instrumentor)
- **AND** ese span tiene `parent_id != None` (anidado — no es root)
- _Verificacion pytest:_ **SIN VERIFICAR — diferido y DECLARADO.**
  `test_opensearch_span_appears_for_lexical_search` existe pero está marcado
  `@pytest.mark.skip` (declaración de autor, NO un salteo por infraestructura ausente, así
  que el gate de cobertura de integración lo cuenta como exclusión explícita — ver
  `tests/support/integration_gate.py`). Su body original era sintético y contaba una historia
  falsa: simulaba una auto-instrumentación que no existe.
  **Además este THEN no lo puede cumplir la solución que se embarcó**: el atributo que exige es
  `db.system == "elasticsearch"`, y lo que se instala es `aiohttp-client`, que emite atributos
  HTTP, no de base de datos. Ver la nota de reconciliación al pie y el punto abierto que dejó.

---

### Requirement: span-manual-arq-job-envuelve-cada-job

`infrastructure/adapters/queue/worker_settings.py` MUST modificar `_make_job_wrapper` para que cada job arq sea envuelto en un span manual. No existe `opentelemetry-instrumentation-arq` (el worker arq no tiene contrib package OTel) — el punto de inyeccion central es `_make_job_wrapper` que ya intercepta TODOS los jobs.

El span DEBE:
- Nombre: `arq.job.<nombre_funcion>` donde `<nombre_funcion>` es `getattr(fn, '__name__', 'unknown')`.
- Atributo `arq.job_id`: `ctx.get("job_id", "unknown")`.
- Atributo `arq.job_try`: `ctx.get("job_try", 0)` (numero de reintento).
- Abrirse ANTES de `await fn(ctx, **kwargs)` y cerrarse DESPUES (con/sin excepcion).
- En caso de excepcion: llamar `span.record_exception(exc)` ANTES de re-raise. La dead-letter logic existente DEBE permanecer intacta.
- **Excepción a la regla anterior**: si lo que sale del job es la señal de reintento de arq, el span
  MUST NOT quedar en estado `ERROR` ni llevar un evento `exception`; MUST llevar el atributo
  `arq.job.retry_deferred = true` y `arq.job.retry_defer_seconds` con la espera pedida. La señal
  MUST re-lanzarse igual (arq la necesita para re-encolar).

El tracer DEBE obtenerse a nivel de modulo: `_tracer = trace.get_tracer("mobeats_kb.worker")`. El span es no-op si `configure_otel` no fue llamado (worker con `OTEL_ENABLED=false`).

(Previously: toda excepción, la señal de reintento incluida, se registraba como excepción y dejaba
el span en `ERROR`.)

#### Scenario: _make_job_wrapper abre un span arq.job.<nombre> por cada job ejecutado

- **GIVEN** `OTEL_ENABLED=true` y `TracerProvider` con `InMemorySpanExporter` configurado
- **AND** una funcion de job fake `async def my_job(ctx, **kwargs): return "ok"` registrada en `_make_job_wrapper`
- **WHEN** el wrapper ejecuta `my_job`
- **THEN** `exporter.get_finished_spans()` contiene exactamente un span con `name == "arq.job.my_job"`
- **AND** ese span tiene `attributes["arq.job_id"]` y `attributes["arq.job_try"]`
- _Verificacion pytest:_ `test_make_job_wrapper_creates_arq_job_span`

#### Scenario: el span del job tiene arq.job_id y arq.job_try como atributos

- **GIVEN** las mismas condiciones
- **AND** `ctx = { "job_id": "test-job-123", "job_try": 2 }`
- **WHEN** el wrapper ejecuta el job
- **THEN** el span tiene `attributes["arq.job_id"] == "test-job-123"`
- **AND** `attributes["arq.job_try"] == 2`
- _Verificacion pytest:_ `test_arq_span_attributes_job_id_and_try`

#### Scenario: el span registra la excepcion si el job falla y re-raise ocurre

- **GIVEN** una funcion de job que lanza `RuntimeError("fallo de prueba")`
- **AND** `InMemorySpanExporter` activo
- **WHEN** el wrapper ejecuta el job (que fallara)
- **THEN** el span en `get_finished_spans()` tiene `status.StatusCode == ERROR` (o `span.status.status_code == StatusCode.ERROR`)
- **AND** los eventos del span contienen un evento de tipo `"exception"` con el mensaje `"fallo de prueba"`
- **AND** la excepcion se re-raise (el wrapper no la suprime)
- _Verificacion pytest:_ `test_arq_span_records_exception_and_reraises`

#### Scenario: el span del job es no-op si otel_enabled es False

- **GIVEN** `OTEL_ENABLED=false` (sin configure_otel — no hay TracerProvider registrado)
- **AND** `InMemorySpanExporter` NO instalado
- **WHEN** el wrapper ejecuta un job
- **THEN** el job se ejecuta correctamente sin ningun error relacionado con OTel
- **AND** `trace.get_tracer("mobeats_kb.worker").start_as_current_span(...)` devuelve un span inerte (no-op) sin lanzar excepciones
- _Verificacion pytest:_ `test_arq_span_is_noop_without_tracer_provider`

#### Scenario: un reintento diferido no es un span de error

- **GIVEN** `InMemorySpanExporter` activo y un job que lanza la señal de reintento con espera de 120 s, con `job_try = 1` y `max_tries = 4`
- **WHEN** el wrapper ejecuta el job
- **THEN** el span no está en `ERROR`, no tiene evento `exception`, tiene `arq.job.retry_deferred == True` y `arq.job.retry_defer_seconds == 120`
- **AND** la señal se re-lanza y no se escribe dead-letter
- _Verificacion pytest:_ `test_arq_span_marks_a_deferred_retry_without_error_status` — a crear (`tests/unit/observability/test_arq_job_span.py`)

---

### Requirement: service-name-diferenciado-por-workload

Cada workload DEBE registrar su `TracerProvider` con un `service.name` distinto que permita filtrar trazas por workload en SigNoz:

| Workload | `service.name` | Como se pasa |
|----------|---------------|--------------|
| Deployment api (proceso unico — rag corre dentro del mismo proceso) | `mobeats-kb-api` | `OTEL_SERVICE_NAME` env inline en `api-deployment.yaml` + default en Settings. Nota: `rag-deployment.yaml` existe como Deployment standalone con `OTEL_SERVICE_NAME=mobeats-kb-rag`, pero su entrypoint `["uv","run","python","-m","mobeats_kb.rag"]` produce CrashLoopBackOff (sin `__main__.py`); ese `service.name` es COSMETICO hasta que exista un entrypoint real. |
| Deployment worker | `mobeats-kb-worker` | `configure_otel(app=None, service_name="mobeats-kb-worker")` en `_worker_startup` |

El `Resource` construido en `configure_otel` DEBE contener:
- `service.name`: `service_name` parametro si se pasa, sino `settings.otel_service_name` (que lee `OTEL_SERVICE_NAME` del env — AD-B7-7).
- `service.version`: constante `mobeats_kb.__version__` (o `"0.8.0"` hasta que se resuelva la decision menor abierta del design §7).
- `deployment.environment`: `settings.environment` (que lee `APP_ENV` via alias).

MUST NOT incluir `OTEL_SERVICE_NAME` en el ConfigMap `mobeats-kb-otel-config` (es el unico campo que difiere por workload — AD-B7-7). El resto de la config OTEL (endpoint, resource attrs base) SI va en el ConfigMap compartido.

#### Scenario: el Resource del api tiene service.name mobeats-kb-api

- **GIVEN** `OTEL_ENABLED=true`, `OTEL_SERVICE_NAME=mobeats-kb-api`
- **AND** `telemetry._CONFIGURED = False`
- **AND** `TracerProvider` y `OTLPSpanExporter` mockeados para capturar el `resource` pasado
- **WHEN** `configure_otel(app=None)` es invocado
- **THEN** el `Resource` pasado al `TracerProvider` tiene `attributes["service.name"] == "mobeats-kb-api"`
- **AND** `attributes["service.version"]` existe y no es vacio
- **AND** `attributes["deployment.environment"]` existe y no es vacio
- _Verificacion pytest:_ `test_resource_has_service_name_api`

#### Scenario: el Resource del worker tiene service.name mobeats-kb-worker cuando se pasa el override

- **GIVEN** `OTEL_ENABLED=true`
- **AND** `TracerProvider` mockeado
- **WHEN** `configure_otel(app=None, service_name="mobeats-kb-worker")` es invocado
- **THEN** el `Resource` tiene `attributes["service.name"] == "mobeats-kb-worker"`
- _Verificacion pytest:_ `test_resource_has_service_name_worker_with_override`

---

### Requirement: traza-e2e-muestra-span-http-root-con-hijos-auto

Esta es la verificacion del **gate F1** (proposal §F1): un `POST /query` real con `OTEL_ENABLED=true` DEBE generar una traza en la que el span HTTP de FastAPI (creado por `FastAPIInstrumentor`) sea el span RAIZ (sin parent) y los spans de SQLAlchemy, Redis, httpx y OpenSearch aparezcan como hijos directos o indirectos (con `parent_id` trazable hasta el span HTTP raiz).

La jerarquia minima esperada en el gate F1 (antes de que existan los spans de nodo RAG de `custom-spans-llm-rag`):

```
HTTP POST /query                    [FastAPIInstrumentor — root, parent_id=None]
  db.query (PostgreSQL)             [SQLAlchemyInstrumentor — hijo del HTTP]
  redis.GET / redis.command         [RedisInstrumentor — hijo del HTTP]
  POST http://ollama:11434/api/...  [HTTPXClientInstrumentor — hijo del HTTP]
  search (OpenSearch)               [OpenSearchInstrumentor — hijo del HTTP]
```

MUST verificar que los spans auto-instrumentados tienen `parent_id != None` y que el span raiz (HTTP) tiene `parent_id == None`.

#### Scenario: POST /query con OTEL_ENABLED=true genera el span HTTP root y hijos auto

- **GIVEN** `OTEL_ENABLED=true`
- **AND** app levantada con `configure_otel(app)` (todos los instrumentors instalados)
- **AND** `InMemorySpanExporter` inyectado (reemplaza OTLPSpanExporter)
- **AND** testcontainers Postgres + OpenSearch corriendo
- **AND** Ollama mockeado para responder a `POST /api/embed` con un vector fake
- **AND** Claude mockeado para responder a `POST /v1/messages` con una respuesta fake (o `AsyncAnthropic` mockeado)
- **WHEN** `POST /query` es invocado con `{ "project_id": "test-proj", "question": "test question" }` y un JWT valido
- **THEN** `exporter.get_finished_spans()` contiene al menos un span con `parent_id == None` cuyo nombre incluye `POST /query` o `POST /api/query` (span HTTP root de FastAPI)
- **AND** existe al menos un span con `attributes["db.system"] == "postgresql"` y `parent_id != None`
- **AND** existe al menos un span con `attributes["db.system"] == "redis"` y `parent_id != None`
- **AND** existe al menos un span con `attributes["http.method"] == "POST"` (httpx Ollama) y `parent_id != None`
- **AND** existe al menos un span con `attributes["db.system"]` en `{"elasticsearch", "opensearch"}` y `parent_id != None`
- _Verificacion pytest:_ **PARCIAL.**
  `test_real_request_produces_auto_instrumented_http_root_with_children` (integracion) cubre la
  propiedad de FORMA con auto-instrumentación REAL: levanta la app SIN patchear
  `_install_auto_instrumentation`, emite un request real, y asserta que el span HTTP de
  `FastAPIInstrumentor` es raíz (`parent is None`, `kind == SERVER`) y que todo span de esa traza
  es trazable hasta él. El test no crea ningún span. Evidencia de que puede fallar: quitando
  `FastAPIInstrumentor.instrument_app(app)` de `configure_otel`, el test se pone rojo mientras los
  cinco smoke tests del mismo archivo siguen verdes.
  **Lo que NO cubre:** corre sobre `GET /health`, no sobre `POST /query`. Los cuatro THEN de
  atributos de este scenario — `db.system=postgresql`, `db.system=redis`, `http.method` de httpx y
  `db.system` de OpenSearch — siguen **SIN VERIFICAR**: necesitan Postgres + OpenSearch + Ollama
  vivos. Se eligió `/health` porque es el único endpoint que no toca ningún adapter, así que la
  única causa posible de rojo es que la instrumentación HTTP dejó de emitir la jerarquía.
  Antes citaba `test_e2e_post_query_generates_http_root_with_auto_instrumented_children`, que jamás
  emitió un `POST /query`: creaba un span llamado `test.integration.verification` y asertaba ese
  nombre, más un `assert trace.get_tracer_provider() is not None` que no podía fallar nunca
  (`get_tracer_provider()` devuelve un `ProxyTracerProvider` cuando no hay ninguno seteado y NUNCA
  devuelve `None`).

#### Scenario: todos los spans hijos son trazables al span HTTP root

- **GIVEN** las mismas condiciones del scenario anterior
- **WHEN** `POST /query` genera multiples spans
- **THEN** para cada span con `parent_id != None`, existe una cadena de parent_id que eventualmente llega a un span con `parent_id == None` (el root)
- _Verificacion pytest:_ `test_real_request_produces_auto_instrumented_http_root_with_children`
  (integracion). La
  caminata de `parent_id` hasta el root corre sobre los spans que emite `FastAPIInstrumentor`, no
  sobre un árbol que el test acabe de construir, así que puede fallar.
  Antes citaba `test_all_spans_traceable_to_http_root`, que armaba a mano tres spans cuyo root se
  llamaba `root.span` — no había ningún span `http.root` en el archivo — de modo que la caminata
  terminaba siempre por construcción; encima su assert final (`assert current is not None`) también
  pasaba si la cadena se cortaba en un span intermedio. Renombrado a
  `test_exporter_preserves_manual_parent_child_hierarchy_smoke`, y ahora sí asserta contra el root
  ESPERADO en vez de contra "algo no nulo".

---

### Requirement: frontera-otel-sdk-boundary-test-de-pureza

El boundary del SDK de OTel se enforce con un TEST DE PUREZA CUSTOM (pytest), NO con import-linter.

**Por que import-linter NO sirve:** con `include_external_packages=true`, los contratos `forbidden` de import-linter solo aceptan nombres TOP-LEVEL de paquetes externos, no subpaquetes (verificado empiricamente: `uv run lint-imports` aborta con "Invalid forbidden module opentelemetry.exporter: subpackages of external packages are not valid"). Y forbidear el top-level `opentelemetry` completo rompe AD-B7-1, que necesita `opentelemetry.trace` en `rag/` (verificado: contrato BROKEN al plantar `from opentelemetry import trace` en un nodo). No existe ninguna config `forbidden` que bloquee el SDK y permita la api a la vez.

**Solucion:** un test pytest (`tests/unit/test_otel_purity.py`) que recorre los imports (AST-walk) de los modulos de `mobeats_kb.rag`, `mobeats_kb.application`, `mobeats_kb.ports` y `mobeats_kb.domain` y asserta que ninguno importa `opentelemetry.sdk` ni `opentelemetry.exporter` (permitiendo `opentelemetry.trace` / `opentelemetry.context`). Enforcement real en CI (parte de la suite Strict TDD) que expresa EXACTO la frontera que import-linter no puede.

import-linter queda SIN CAMBIOS (sigue cubriendo los vendor SDKs top-level: anthropic/sqlalchemy/jose/etc.). AD-B7-1 se mantiene intacto: los nodos importan `opentelemetry.trace` inline.

#### Scenario: test-de-pureza-falla-si-un-modulo-rag-importa-otel-sdk

- **GIVEN** `tests/unit/test_otel_purity.py` con AST-walk sobre `mobeats_kb.rag`, `mobeats_kb.application`, `mobeats_kb.ports`, `mobeats_kb.domain`
- **AND** un modulo `mobeats_kb.rag.nodes.test_violation` (temporal) que contiene `import opentelemetry.sdk.trace`
- **WHEN** `uv run pytest tests/unit/test_otel_purity.py` es ejecutado
- **THEN** el test falla con AssertionError mencionando `opentelemetry.sdk` como importacion prohibida
- _Verificacion pytest:_ `test_purity_fails_if_rag_imports_otel_sdk` (adversarial — gate F2)

#### Scenario: test-de-pureza-pasa-si-un-nodo-rag-importa-otel-trace-api

- **GIVEN** el mismo test de pureza
- **AND** un nodo real (ej. `apps/backend/src/mobeats_kb/rag/nodes/retriever.py`) que importa `from opentelemetry import trace`
- **WHEN** `uv run pytest tests/unit/test_otel_purity.py` es ejecutado
- **THEN** el test pasa (exit code 0) — `opentelemetry.trace` esta en la lista de imports permitidos
- _Verificacion pytest:_ `test_rag_layers_otel_trace_is_allowed`
  (`tests/unit/test_otel_purity.py`, gate F2) — **cita corregida (auditoría 2026-09-02):** decía
  `test_purity_passes_for_otel_api_in_rag`, que no resuelve a ningún test. Acá la propiedad SÍ estaba
  verificada, sólo bajo otro nombre; se retarguetea a ese, no se declara un hueco que no existe.

#### Scenario: lint-imports-queda-kept-sin-cambios-tras-la-decision-ad-b7-3

- **GIVEN** `pyproject.toml` con contratos import-linter SIN cambios (no se agrega `opentelemetry.sdk` ni `opentelemetry.exporter` a ningun `forbidden_modules`)
- **AND** los nodos rag importan `opentelemetry.trace` (AD-B7-1)
- **WHEN** `uv run lint-imports` es ejecutado
- **THEN** los 3 contratos quedan KEPT (exit code 0)
- _Verificacion:_ **no es un pytest — lo verifica el gate de CI.** `uv run lint-imports` corre en
  `.gitlab/ci/lint.yml` (y en `task backend:lint`), y un contrato BROKEN devuelve exit != 0, con lo
  cual el THEN de este scenario es exactamente la condición de éxito del job.
  **Cita corregida (auditoría 2026-09-02):** decía `test_lint_imports_all_contracts_kept_after_ad_b7_3`,
  que no resuelve a ningún test y nunca existió. Es el modo de falla conocido del control de citas
  colgadas: el requirement está bien verificado, pero por un instrumento que NO es un pytest, así
  que inventar el test para que la cita resuelva habría sido el arreglo equivocado.

---

## Nota de reconciliación (F1/F2 — implementación)

Durante la implementación de F1 se descubrió que el requisito `opensearch-instrumentor-cubre-async-open-search` no puede cumplirse con ningún paquete dedicado en PyPI. Resuelto en F2 mediante el instrumentor aiohttp-client.

**(a) OpenSearch: cubierto por `opentelemetry-instrumentation-aiohttp-client` (resuelto en F2).**
`opentelemetry-instrumentation-opensearch-py` NO existe en PyPI. El paquete
`opentelemetry-instrumentation-elasticsearch` apunta al cliente `elasticsearch` (no a
`opensearch-py`) y es incompatible. Sin embargo, `AsyncOpenSearch(hosts=[...])` sin
`connection_class` usa `AIOHttpConnection` (aiohttp) por defecto — confirmado en el código
del adapter (`infrastructure/adapters/search/opensearch_adapter.py`). El instrumentor
`opentelemetry-instrumentation-aiohttp-client` parchea `aiohttp.ClientSession` globalmente
y captura todas las llamadas HTTP de OpenSearch. Por lo tanto, `_install_auto_instrumentation()`
instala **4 instrumentors** (SQLAlchemy, Redis, httpx, aiohttp-client). El requirement
`opensearch-instrumentor-cubre-async-open-search` queda **RECONCILIADO** con esta solución.

**(a.1) PENDIENTE DE DECISIÓN — el texto normativo nunca se reconcilió con esta nota
(auditoría 2026-09-02).** "Reconciliado" se declaró acá, al pie y en una sección explícitamente no
normativa, pero los MUST de arriba siguen pidiendo lo que esta misma nota dice que no existe. Tres
lugares concretos, todos contradichos por el código que se embarcó
(`api/telemetry.py::_install_auto_instrumentation`, que instala `AioHttpClientInstrumentor`):

- El requirement `instrumentors-se-instalan-una-unica-vez-tras-el-provider`, punto 4, exige
  `OpenSearchInstrumentor().instrument()`, y su lista de dependencias exige
  `opentelemetry-instrumentation-opensearch-py` — el paquete que esta nota documenta como
  inexistente en PyPI. `pyproject.toml` declara `opentelemetry-instrumentation-aiohttp-client`.
- El scenario de ese requirement exige que `OpenSearchInstrumentor().instrument` sea llamado
  exactamente una vez; el unit test que lo verifica mockea `AioHttpClientInstrumentor`.
- El requirement `opensearch-instrumentor-cubre-async-open-search` exige un span con
  `attributes["db.system"] == "elasticsearch"`. `aiohttp-client` emite atributos HTTP, no de base
  de datos, así que ese THEN no es alcanzable con la solución embarcada — no es sólo un nombre
  desactualizado.

No se reescribieron esos MUST acá porque cambiarlos es una decisión de producto, no una corrección
de cita: hay que elegir entre (i) reescribir el requirement contra atributos HTTP de aiohttp, que es
lo que realmente se puede observar, (ii) retirarlo y mover la cobertura de timing de OpenSearch al
span inline `rag.retriever` de F2, que es donde de hecho está, o (iii) mantenerlo como requirement
NO satisfecho y declarado. Lo que no puede quedar es un MUST que el código contradice sin que el
archivo lo diga.

**(b) Tests de integración en `tests/integration/observability/`.**
Los tests en ese directorio eran **exporter-smoke tests**: crean spans sintéticos manualmente
con `tracer.start_as_current_span(...)` y verifican que el `InMemorySpanExporter` los
captura. No ejercen instrumentación real end-to-end (que requeriría testcontainers +
adapters reales activos). El test `test_opensearch_span_appears_for_lexical_search` ha sido
marcado con `pytest.skip` porque su body original era sintético y transmitía una historia
incorrecta (simulaba instrumentación automática que no existe).

**(b.1) Esta nota describía el problema y NO alcanzó (auditoría 2026-09-02).** Decía correctamente
que eran smoke tests, pero era una nota *no normativa* al pie, mientras los scenarios normativos
seguían citando esos mismos tests como su `_Verificacion pytest:_`. Un lector de un requirement veía
"verificado"; sólo un lector que llegaba hasta acá veía que no. Lo que se hizo:

1. **La causa raíz estaba en el fixture, no en los tests.** `configured_app` —el único fixture que
   levanta la app— patcheaba `mobeats_kb.api.telemetry._install_auto_instrumentation`, en un archivo
   llamado `test_e2e_auto_instrumentation.py`. Ese patch se quitó: se verificó ejecutándolo que la
   instrumentación real no necesita infraestructura viva (`create_async_engine` es lazy y los otros
   tres instrumentors son parches globales de librería).
2. **Los seis tests se renombraron, no se borraron**, a `test_exporter_captures_*_smoke` /
   `test_exporter_preserves_*_smoke` (dos se fusionaron: uno era estrictamente más débil que el
   otro). Borrarlos habría dejado los scenarios de esta capability en cero cobertura mientras la
   spec seguía diciendo "verificado" — cambiar una mentira visible por una invisible.
3. **Se agregó un test real**: `test_real_request_produces_auto_instrumented_http_root_with_children`
   emite un request real y asserta la jerarquía que produce `FastAPIInstrumentor`, sin crear ningún
   span. Contraprueba de que puede fallar: al quitar `FastAPIInstrumentor.instrument_app(app)` de
   `configure_otel`, ese test se pone rojo y los cinco smoke tests siguen verdes.
4. **Cada scenario dice ahora si está verificado o no**, en lugar de citar un test que no puede
   fallar para su propiedad.

Sigue pendiente lo mismo que estaba pendiente: la verificación E2E real de auto-instrumentación
anidada (un `POST /query` real produciendo spans hijos SQLAlchemy/Redis/httpx bajo el span HTTP de
FastAPI), que necesita el pipeline RAG real con testcontainers.

---

## Comportamientos diferidos (NO en esta capability)

Los siguientes comportamientos estan explicitamente fuera del alcance de `auto-instrumentation`:

- **Spans custom de nodo RAG** (`rag.retriever`, `rag.query_analyzer`, etc.) y span `rag.pipeline`: cubiertos en la capability `custom-spans-llm-rag`.
- **Span LLM** (`llm.generate` con `llm.input_tokens`/`llm.output_tokens`): cubierto en `custom-spans-llm-rag`.
- **SigNoz UI visible en port-forward**: cubierto en `signoz-helm-deploy`.
- **`rag.faithfulness_score` en runtime**: la faithfulness es offline-only (`faithfulness_judged` de `mobeats_kb.infrastructure.ops.evaluate_answers`). El atributo se emite null hasta que exista scoring en runtime (R6, diferido a trabajo futuro).
- **B7.4** (OTel frontend, Web Vitals, propagacion de traza browser-backend): change separado.
- **B7.5** (dashboards + alertas P1/P2/P3 del PRD §7.3): change separado.
- **CloudWatch / PagerDuty**: diferidos a B8.
- ~~**stream() tokens en ClaudeAdapter**: F2 captura model/latency pero no tokens de stream; `/query` y `/validate` usan `generate`/`generate_tool` en el MVP (diferido a trabajo futuro).~~ **Resuelto por `streaming-e-hilo-de-conversacion` (2026-10-10):** `stream()` se retiró de `LLMPort` y `stream_with_usage` emite tokens (`custom-spans-llm-rag` §`span-llm-en-claude-adapter-captura-tokens-model-latency`).
