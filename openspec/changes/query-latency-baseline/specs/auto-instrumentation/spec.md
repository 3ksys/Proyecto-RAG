# Delta for auto-instrumentation

Base: `openspec/specs/auto-instrumentation/spec.md`. Fuente: brief del orquestador del 2026-10-06
(carril Chico).

- **MODIFIED** `httpx-instrumentor-cubre-embeddings-ollama`: el embedding de la pregunta ya no ocurre
  en el nodo `retriever` sino en el nodo `embedder` (`rag-graph §embedder-calcula-el-vector-de-la-pregunta`),
  así que el padre esperado del span httpx pasa a ser `rag.embedder`. Sin el cambio, el texto
  nombraría un padre que ya no puede serlo. El estado "SIN VERIFICAR" no cambia.
- **MODIFIED** `instrumentors-se-instalan-una-unica-vez-tras-el-provider`: Redis se instala solo si
  `instrument_redis` (default `True`, el api); el worker lo omite. Hallazgo RESILIENCE-002 del review.
- **MODIFIED** `redis-instrumentor-cubre-el-pool-arq`: cubre el encolado desde el api; el worker no
  instala el instrumentor.

## MODIFIED Requirements

### Requirement: instrumentors-se-instalan-una-unica-vez-tras-el-provider

`api/telemetry.py` MUST exportar una funcion interna `_install_auto_instrumentation(*, instrument_redis: bool = True)` que instale exactamente los siguientes cuatro instrumentors (tres cuando `instrument_redis` es `False`) (AD-B7-5: SQLAlchemy, NO asyncpg — evita doble conteo R5):

1. `SQLAlchemyInstrumentor().instrument(engine=...)` sobre **LOS DOS** engines de Postgres: el de `session.get_engine()` (rol `mobeats_app`) y el de `identity_session.get_identity_engine()` (rol `mobeats_identity`). Son dos `AsyncEngine` distintos y el instrumentor se ata a un engine concreto, asi que hacen falta DOS llamadas.
2. `RedisInstrumentor().instrument()` — SOLO si `instrument_redis` es `True` (el default, que usa el api: cubre el encolado de jobs en el pool arq). `configure_otel(..., instrument_redis=...)` lo propaga. El worker pasa `False` y MUST NOT instalarlo: el loop de polling de arq consulta Redis aunque no haya ningun job y FUERA de todo span de job, asi que cada consulta seria una traza raiz de un solo span — del orden de dos por segundo por worker ocioso — hacia el SigNoz compartido.
3. `HTTPXClientInstrumentor().instrument()` — cubre los embeddings Ollama en `ollama_adapter.py`.
4. `OpenSearchInstrumentor().instrument()` — cubre `AsyncOpenSearch` en `opensearch_adapter.py`.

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
