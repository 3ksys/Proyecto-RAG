# Delta for auto-instrumentation

> Trazabilidad: `design.md` §5. `RedisInstrumentor` sigue instalado global (Redis SIGUE ahí — el pool
> de arq lo usa) — este requirement se AMENDA, no se retira: pierde uno de sus dos consumidores
> citados (la blacklist de JWT) pero conserva el otro (arq) intacto. El scenario que citaba el
> consumidor retirado se reescribe contra el consumidor que queda; no se pierde cobertura real.
>
> **Segunda tanda (corrección RESI-001 del review 4R, 2026-08-24):** los otros dos requirements de
> esta capability afirmaban que el instrumentor de SQLAlchemy "cubre TODAS las queries". Dejó de ser
> cierto en este mismo cambio: `identity_session.get_identity_engine()` es un `AsyncEngine` aparte y
> nadie lo instrumentaba, así que el paso (A) de la resolución de identidad —una query en CADA
> request protegido— no emitía span alguno. Se enmiendan los dos requirements y el escenario unitario
> pasa a assertar QUÉ engines recibió el instrumentor, no cuántas veces se llamó.

## MODIFIED Requirements

### Requirement: redis-instrumentor-cubre-blacklist-y-pool-arq

`RedisInstrumentor` MUST instalarse de forma global (sin engine especifico — instrumenta todas las conexiones Redis del proceso). Esto cubre:

1. El pool de conexiones Redis de arq (worker — cola de jobs).

Cada operacion Redis (`GET`, `SET`, `EXPIRE`, etc.) DEBE generar un span hijo con `attributes["db.system"] == "redis"` anidado bajo el span padre activo en ese momento.

**(Previamente: cubría también `ValkeyBlacklistAdapter` — auth blacklist, verificaba `jti` en cada
request autenticado. Esa blacklist fue retirada por identity-authz-and-areas §5 (Google no emite
`jti`; revocación ahora por `users.status`/`tokens_valid_from` en Postgres, que ya está cubierto por
el instrumentor de SQLAlchemy, no por este). El único consumidor real de Redis que queda es el pool
de arq — el nombre y el escenario de abajo se reescriben contra él.)**

#### Scenario: un job arq encolado genera un span Redis hijo bajo el span del job

- **GIVEN** `OTEL_ENABLED=true` con `InMemorySpanExporter`
- **AND** app levantada con `configure_otel(app)` (incluye `RedisInstrumentor`)
- **AND** Redis corriendo (testcontainer o mock del cliente Redis)
- **WHEN** un job arq es encolado (`arq.enqueue_job`)
- **THEN** `exporter.get_finished_spans()` contiene al menos un span con `attributes["db.system"] == "redis"`
- **AND** ese span tiene `parent_id != None` (anidado — no es root)
- _Verificacion pytest:_ `test_redis_span_appears_as_child_for_arq_pool_operation` (integracion) —
  renombrado desde `test_redis_span_appears_as_child_for_blacklist_check`

#### Scenario: el span arq job tiene spans Redis hijos para operaciones de cola

- **GIVEN** worker configurado con `OTEL_ENABLED=true` y `configure_otel(app=None, service_name="mobeats-kb-worker")`
- **AND** `InMemorySpanExporter` inyectado en el TracerProvider del worker
- **AND** Redis corriendo
- **WHEN** un job arq es encolado y ejecutado (via `_make_job_wrapper`)
- **THEN** `exporter.get_finished_spans()` contiene el span `arq.job.<nombre>` (root del job)
- **AND** contiene al menos un span con `attributes["db.system"] == "redis"` anidado bajo el span del job
- _Verificacion pytest:_ `test_arq_job_executes_with_redis_child_span_under_arq_job_span`
  (integracion) — **corregido acá**: la spec origen citaba `test_arq_job_has_redis_child_spans`,
  que no resuelve a ningún test existente (mismo defecto de citas colgadas que este repo audita
  en `CLAUDE.md` — 92/843 al último barrido). Corregido al nombre real mientras se amenda este
  requirement, no se deja pasar de largo.

---

### Requirement: instrumentors-se-instalan-una-unica-vez-tras-el-provider

`api/telemetry.py` MUST exportar una funcion interna `_install_auto_instrumentation()` que instale exactamente los siguientes cuatro instrumentors (AD-B7-5: SQLAlchemy, NO asyncpg — evita doble conteo R5):

1. `SQLAlchemyInstrumentor().instrument(engine=...)` sobre **LOS DOS** engines de Postgres: el de `session.get_engine()` (rol `mobeats_app`) y el de `identity_session.get_identity_engine()` (rol `mobeats_identity`). Son dos `AsyncEngine` distintos y el instrumentor se ata a un engine concreto, asi que hacen falta DOS llamadas.
2. `RedisInstrumentor().instrument()` — cubre el pool arq del worker.
3. `HTTPXClientInstrumentor().instrument()` — cubre los embeddings Ollama en `ollama_adapter.py`.
4. `OpenSearchInstrumentor().instrument()` — cubre `AsyncOpenSearch` en `opensearch_adapter.py`.

**(Previamente el punto 1 decia `SQLAlchemyInstrumentor().instrument(engine=get_engine().sync_engine)` — "cubre TODAS las queries". Esa afirmacion dejo de ser cierta cuando identity-authz-and-areas agrego un SEGUNDO engine: el paso (A) de la resolucion de identidad — una query sobre `users` que corre en TODOS los requests protegidos — no emitia ningun span. El punto 2 citaba ademas `ValkeyBlacklistAdapter`, retirado por §5; ver el requirement `redis-instrumentor-cubre-blacklist-y-pool-arq` de arriba, que lo amenda por separado.)**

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

---

### Requirement: sqlalchemy-instrumentor-cubre-todas-las-queries-del-sessionmaker

`SQLAlchemyInstrumentor` MUST instrumentar **los dos** engines de Postgres del proceso, usando el `sync_engine` de cada uno: el de `get_engine()` (`infrastructure/persistence/postgres/session.py`, rol `mobeats_app`) y el de `get_identity_engine()` (`infrastructure/persistence/postgres/identity_session.py`, rol `mobeats_identity`).

Todas las queries de la aplicacion — incluyendo `query.py`, `validate.py` y `tenant_guc.py` (`set_tenant_guc`) — pasan por el `async_sessionmaker` construido sobre el PRIMER engine, y el instrumentor genera un span hijo `db.query` (o `db.sql.query`) por cada operacion SQL ejecutada dentro del contexto del request.

El SEGUNDO engine NO es alcanzable desde ese sessionmaker: es una conexion fisicamente separada, con otro rol, creada precisamente para poder leer `users` ANTES de que exista un GUC de org (design §4). El paso (A) de `PostgresIdentityAdapter.resolve` corre por ahi en TODOS los requests protegidos, asi que sin esta segunda llamada esa query queda fuera de toda traza.

**(Previamente este requirement nombraba un solo engine y afirmaba que cubria "TODAS las queries". Era cierto cuando habia un solo engine y dejo de serlo con `identity-authz-and-areas`; la afirmacion sobrevivio al cambio que la volvio falsa, y el hueco era invisible en las trazas justamente porque no emitia trazas.)**

MUST NOT instrumentar asyncpg directamente (AD-B7-5). El acceso crudo a la conexion en `tenant_guc.py` (`set_tenant_guc(conn, claims)`) queda cubierto porque viaja sobre la misma conexion SQLAlchemy ya instrumentada.

#### Scenario: POST /query genera un span hijo SQLAlchemy bajo el span HTTP de FastAPI

- **GIVEN** `OTEL_ENABLED=true`
- **AND** `TracerProvider` configurado con `InMemorySpanExporter` (reemplaza el OTLPSpanExporter via monkeypatch del provider antes de instalar instrumentors)
- **AND** app FastAPI levantada con `configure_otel(app)` (incluye `FastAPIInstrumentor.instrument_app`)
- **AND** testcontainer Postgres corriendo con las migraciones aplicadas
- **WHEN** `POST /query` es invocado con un payload valido `{ project_id, question }`
- **THEN** `exporter.get_finished_spans()` contiene al menos un span cuyo `name` comienza con `SELECT` o `INSERT` (span SQLAlchemy) o cuyo `attributes["db.system"] == "postgresql"`
- **AND** ese span tiene un `parent_id` (no es root) — esta anidado bajo el span HTTP de FastAPI
- _Verificacion pytest:_ `test_sqlalchemy_span_appears_as_child_under_http_root` (integracion)
